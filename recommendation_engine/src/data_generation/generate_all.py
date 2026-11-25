#!/usr/bin/env python3
"""Reproducible TailorBird synthetic data generator (vectorized)."""
from __future__ import annotations
import argparse, json, hashlib
from pathlib import Path
import numpy as np
import pandas as pd

SEED_DEFAULT=20261125
PROFILE_COLS=['occupation','student_campus_dress','professional_industry','professional_dress_code','professional_work_mode','freelancer_field','freelancer_meeting_frequency','general_routine_style','weekly_routine_profile','selected_styles','disliked_styles','preferred_colors','disliked_colors','selected_fits','comfort_vs_appearance','simple_vs_experimental','selected_occasions','budget_tier','shopping_philosophy','preferred_categories','comfort_priority','familiar_vs_new','repeat_frequency','variety_preference']
APPAREL=set('Baby Dolls|Bath Robe|Blazers|Boxers|Bra|Briefs|Camisoles|Capris|Churidar|Clothing Set|Dresses|Dupatta|Innerwear Vests|Jackets|Jeans|Jeggings|Jumpsuit|Kurta Sets|Kurtas|Kurtis|Leggings|Lehenga Choli|Lounge Pants|Lounge Shorts|Lounge Tshirts|Nehru Jackets|Night suits|Nightdress|Patiala|Rain Jacket|Rain Trousers|Robe|Rompers|Salwar|Salwar and Dupatta|Sarees|Shapewear|Shirts|Shorts|Shrug|Skirts|Stockings|Sweaters|Sweatshirts|Swimwear|Tights|Tops|Track Pants|Tracksuits|Trousers|Trunk|Tshirts|Tunics|Waistcoat'.split('|'))
FOOTWEAR=set('Booties|Casual Shoes|Flats|Flip Flops|Formal Shoes|Heels|Sandals|Sports Sandals|Sports Shoes'.split('|'))
PERSONAL=set('Body Lotion|Body Wash and Scrub|Compact|Concealer|Deodorant|Eye Cream|Eyeshadow|Face Moisturisers|Face Scrub and Exfoliator|Face Serum and Gel|Face Wash and Cleanser|Foundation and Primer|Fragrance Gift Set|Hair Colour|Highlighter and Blush|Kajal and Eyeliner|Lip Care|Lip Gloss|Lip Liner|Lip Plumper|Lipstick|Makeup Remover|Mascara|Mask and Peel|Mens Grooming Kit|Nail Essentials|Nail Polish|Perfume and Body Mist|Sunscreen|Toner'.split('|'))
SPORTS={'Basketballs','Footballs','Water Bottle'}; HOME={'Cushion Covers'}; ELECTRONICS={'Ipad'}; FREE={'Free Gifts'}
ACCESSORIES=set('Accessory Gift Set|Backpacks|Bangle|Belts|Bracelet|Ring|Socks|Caps|Clutches|Cufflinks|Duffel Bag|Earrings|Gloves|Hair Accessory|Handbags|Hat|Headband|Jewellery Set|Key chain|Laptop Bag|Messenger Bag|Mobile Pouch|Mufflers|Necklace and Chains|Pendant|Rucksacks|Scarves|Shoe Accessories|Shoe Laces|Stoles|Sunglasses|Suspenders|Tablet Sleeve|Ties|Ties and Cufflinks|Travel Accessory|Trolley Bag|Umbrellas|Waist Pouch|Wallets|Watches|Wristbands|Beauty Accessory'.split('|'))
SUBCAT={}
def put(names,sub):
 for x in names.split('|'): SUBCAT[x]=sub
put('Backpacks|Clutches|Duffel Bag|Handbags|Laptop Bag|Messenger Bag|Mobile Pouch|Rucksacks|Tablet Sleeve|Trolley Bag|Waist Pouch','Bags'); put('Belts','Belts'); put('Cufflinks','Cufflinks'); put('Ties|Ties and Cufflinks','Ties'); put('Bangle|Bracelet|Earrings|Jewellery Set|Necklace and Chains|Pendant|Ring','Jewellery'); put('Socks','Socks'); put('Lip Care','Lips'); put('Free Gifts','Free Gifts'); put('Shoe Accessories|Shoe Laces','Shoe Accessories'); put('Key chain|Wristbands|Accessory Gift Set','Accessories'); put('Travel Accessory','Bags'); put('Suspenders','Ties'); put('Watches','Watches'); put('Wallets','Wallets'); put('Sunglasses','Eyewear'); put('Caps|Hat|Headband','Headwear'); put('Gloves','Gloves'); put('Mufflers','Mufflers'); put('Scarves|Stoles|Dupatta','Scarves'); put('Umbrellas','Umbrellas'); put('Water Bottle','Water Bottle'); put('Wristbands|Shoe Accessories|Shoe Laces|Travel Accessory|Key chain|Accessory Gift Set|Free Gifts','Accessories'); put('Beauty Accessory|Hair Accessory','Beauty Accessories')
put('Baby Dolls|Night suits|Nightdress|Lounge Pants|Lounge Shorts|Lounge Tshirts|Bath Robe|Robe','Loungewear and Nightwear'); put('Boxers|Bra|Briefs|Camisoles|Innerwear Vests|Shapewear|Stockings|Trunk','Innerwear'); put('Jeans|Jeggings|Leggings|Capris|Patiala|Salwar|Shorts|Skirts|Track Pants|Tights|Trousers|Rain Trousers','Bottomwear'); put('Blazers|Jackets|Nehru Jackets|Rain Jacket|Shrug|Sweaters|Sweatshirts|Tracksuits|Waistcoat','Topwear'); put('Shirts|Tshirts|Tops|Tunics|Kurtas|Kurtis','Topwear'); put('Dresses|Jumpsuit|Rompers|Swimwear','Dress'); put('Churidar|Clothing Set|Kurta Sets|Lehenga Choli|Salwar and Dupatta|Sarees','Saree'); put('Booties|Casual Shoes|Formal Shoes|Flats|Heels|Sandals|Sports Sandals|Sports Shoes','Shoes'); put('Flip Flops','Flip Flops'); put('Body Lotion|Body Wash and Scrub|Deodorant|Fragrance Gift Set|Mens Grooming Kit|Perfume and Body Mist','Fragrance'); put('Compact|Concealer|Eyeshadow|Foundation and Primer|Highlighter and Blush|Kajal and Eyeliner|Lip Gloss|Lip Liner|Lip Plumper|Lipstick|Mascara|Makeup Remover|Nail Essentials|Nail Polish','Makeup'); put('Eye Cream|Face Moisturisers|Face Scrub and Exfoliator|Face Serum and Gel|Face Wash and Cleanser|Mask and Peel|Sunscreen|Toner','Skin Care'); put('Hair Colour','Hair'); put('Basketballs|Footballs','Sports Equipment'); put('Cushion Covers','Home Furnishing'); put('Ipad','Accessories')
# Explicit subcategory corrections after broader group assignments.
SUBCAT.update({'Accessory Gift Set':'Accessories','Free Gifts':'Free Gifts','Ipad':'Accessories','Key chain':'Accessories','Shoe Accessories':'Shoe Accessories','Shoe Laces':'Shoe Accessories','Travel Accessory':'Bags','Wristbands':'Wristbands'})
SUBCAT.update({'Clothing Set':'Apparel Set','Kurta Sets':'Apparel Set','Salwar and Dupatta':'Apparel Set','Lehenga Choli':'Apparel Set','Body Lotion':'Bath and Body','Body Wash and Scrub':'Bath and Body','Eye Cream':'Eyes','Eyeshadow':'Eyes','Kajal and Eyeliner':'Eyes','Mascara':'Eyes','Nail Essentials':'Nails','Nail Polish':'Nails','Perfume and Body Mist':'Perfumes','Fragrance Gift Set':'Perfumes','Sandals':'Sandal','Stoles':'Stoles','Water Bottle':'Water Bottle','Wristbands':'Wristbands','Sunscreen':'Skin','Toner':'Skin','Face Wash and Cleanser':'Skin','Face Scrub and Exfoliator':'Skin','Face Moisturisers':'Skin Care','Face Serum and Gel':'Skin Care','Mask and Peel':'Skin Care'})
ROLE={}
for s,r in [(APPAREL,'clothing'),(FOOTWEAR,'footwear'),(ACCESSORIES,'accessory_complement'),(PERSONAL,'personal_care'),(SPORTS,'sports_goods'),(HOME,'home_goods'),(ELECTRONICS,'electronics'),(FREE,'promotion')]:
 for t in s: ROLE[t]=r
TOP_TYPES=['Blazers','Camisoles','Jackets','Kurtas','Kurtis','Nehru Jackets','Shirts','Sweaters','Sweatshirts','Tops','Tshirts','Tunics','Waistcoat','Lounge Tshirts']
BOTTOM_TYPES=['Capris','Jeans','Jeggings','Leggings','Lounge Pants','Lounge Shorts','Patiala','Salwar','Shorts','Skirts','Track Pants','Tights','Trousers']
SHOE_TYPES=sorted(FOOTWEAR)
COMPLEMENT_TYPES=sorted(ACCESSORIES|{'Body Lotion','Deodorant','Perfume and Body Mist','Sunscreen','Mens Grooming Kit'})
STYLES=['Casual','Smart casual','Formal','Streetwear','Minimalist','Classic','Bohemian','Traditional Indian','Sporty','Vintage','Chic']; FITS=['Slim','Regular','Relaxed','Oversized','Tailored']
OCCASIONS=['everyday','work','business_meeting','weekend_outing','family_gathering','cultural_event','wedding','wedding_reception','party','gala','conference','running','travel','sports','date_night']
COLORS=['Beige','Black','Blue','Navy Blue','Brown','Grey','Green','Olive','Red','Burgundy','Pink','Purple','Yellow','Orange','Cream','Maroon','Teal','Turquoise Blue','Off White','Mustard','Lavender','White','Multi']
PATTERNS=['Solid','Printed','Striped','Checked','Embroidered','Colourblocked','Textured','Patterned','Washed','Self Design']; SEASONS=['Summer','Winter','Spring','Fall']; USAGES=['Casual','Ethnic','Formal','Home','Party','Smart Casual','Sports','Travel']; GENDERS=['Men','Women','Unisex','Boys','Girls']; AGES=['Adults-Men','Adults-Women','Adults-Unisex','Kids-Boys','Kids-Girls','Kids-Unisex']

def toks(x): return [v.strip() for v in str(x).split('|') if v.strip() and v!='nan']
def role(t): return ROLE.get(t,'accessory_complement')
def master(t):
 if t=='Socks': return 'Apparel'
 r=role(t); return {'clothing':'Apparel','footwear':'Footwear','accessory_complement':'Accessories','personal_care':'Personal Care','sports_goods':'Sporting Goods','home_goods':'Home','electronics':'Accessories','promotion':'Free Items'}[r]
def formality_for_occ(o): return np.array([{'work':.78,'business_meeting':.92,'wedding':.88,'wedding_reception':.88,'gala':.95,'running':.12,'sports':.15,'everyday':.38,'weekend_outing':.35,'travel':.35,'party':.65,'date_night':.65}.get(x,.5) for x in o],dtype=float)
def sample_products(types, by_type, rng):
 out=np.empty(len(types),dtype=int)
 for t in np.unique(types):
  ix=np.flatnonzero(types==t); out[ix]=rng.choice(by_type[t],size=len(ix),replace=True)
 return out
def user_sets(users,col): return [set(toks(x)) for x in users[col].fillna('')]
def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--source-users',default='data/source/synthetic_users.csv'); ap.add_argument('--class-mappings',default='data/source/class_mappings.json'); ap.add_argument('--out-dir',default='data/generated'); ap.add_argument('--report-dir',default='data/reports'); ap.add_argument('--users',type=int,default=20000); ap.add_argument('--seed',type=int,default=SEED_DEFAULT); ap.add_argument('--outfit-rows',type=int,default=200000); ap.add_argument('--product-rows',type=int,default=150000); ap.add_argument('--complement-rows',type=int,default=150000); a=ap.parse_args()
 rng=np.random.default_rng(a.seed); out=Path(a.out_dir); rep=Path(a.report_dir); out.mkdir(parents=True,exist_ok=True); rep.mkdir(parents=True,exist_ok=True)
 src=pd.read_csv(a.source_users); mappings=json.loads(Path(a.class_mappings).read_text()); article_types=mappings['articleType']['classes']; assert len(article_types)==142
 # Profile resampling preserves original source distributions and conditional fields.
 users=src.iloc[rng.integers(0,len(src),size=a.users)].reset_index(drop=True).copy(); users['synthetic_user_id']=[f'tb_user_{i+1:05d}' for i in range(a.users)]
 for col,univ in [('selected_styles',STYLES),('disliked_styles',STYLES),('preferred_colors',COLORS),('disliked_colors',COLORS),('selected_fits',FITS),('selected_occasions',OCCASIONS)]:
  vals=[]
  for old in users[col].fillna(''):
   arr=toks(old)
   if rng.random()<.28:
    v=str(rng.choice(univ))
    if v not in arr: arr.append(v)
   vals.append('|'.join((arr or [str(rng.choice(univ))])[:5]))
  users[col]=vals
 users.to_csv(out/'users.csv.gz',index=False,compression='gzip')
 # Catalogue with at least 12 products per exact articleType class.
 prows=[]
 for t in article_types:
  n=18 if t in APPAREL|ACCESSORIES|FOOTWEAR else 12
  for j in range(n):
   idx=len(prows)+1; r=role(t); col=str(rng.choice(COLORS)); fit=str(rng.choice(FITS)) if r=='clothing' else 'not_applicable'; fm=float(rng.beta(2,2)) if r in ('clothing','footwear','accessory_complement') else float(rng.random())
   price=float(np.round(np.exp(rng.uniform(np.log(199),np.log(18000))),2)) if r not in ('personal_care','sports_goods') else float(np.round(rng.uniform(99,3500),2))
   prows.append((f'tb_prod_{idx:06d}',t,master(t),SUBCAT.get(t,'Accessories'),str(rng.choice(GENDERS)),col,str(rng.choice(SEASONS)),str(rng.choice(USAGES)),str(rng.choice(PATTERNS)),str(rng.choice(AGES)),r,str(rng.choice(STYLES)),fit,fm,price,f'SyntheticBrand{rng.integers(1,31):02d}',bool(t!='Free Gifts' and rng.random()>.035),f'generated/{t.lower().replace(" ","_")}/{idx:06d}.jpg'))
 pcols=['product_id','article_type','master_category','sub_category','gender','base_colour','season','usage','pattern','age_group','recommendation_role','style_tag','fit','formality','price','brand','availability','image_path']; prod=pd.DataFrame(prows,columns=pcols); prod.to_csv(out/'products.csv.gz',index=False,compression='gzip')
 prod=prod.reset_index(drop=True); by_type={t:np.flatnonzero(prod.article_type.to_numpy()==t) for t in article_types}; parr={c:prod[c].to_numpy() for c in prod.columns}
 # shared helpers
 def prof_frame(ui): return users.iloc[ui][PROFILE_COLS].reset_index(drop=True)
 def user_ids_for(n): return rng.integers(0,len(users),size=n)
 def session_users(n, group_size=5):
  if n % group_size: raise ValueError('Interaction counts must be divisible by session group size')
  su=rng.integers(0,len(users),size=n//group_size); return np.repeat(su,group_size), np.repeat([f'tb_session_{i+1:07d}' for i in range(n//group_size)],group_size), su
 SET_CACHE={c:user_sets(users,c) for c in ['preferred_colors','disliked_colors','selected_styles','disliked_styles','selected_fits']}
 def pref_membership(ui, col, vals):
  sets=SET_CACHE[col]; return np.fromiter((v in sets[u] for u,v in zip(ui,vals)),dtype=float,count=len(ui))
 # Outfit interactions
 n=a.outfit_rows; ui,sess_ids,sui=session_users(n); uid=users.synthetic_user_id.to_numpy()[ui]
 tt=rng.choice(TOP_TYPES,n); bt=rng.choice(BOTTOM_TYPES,n); st=rng.choice(SHOE_TYPES,n); ti=sample_products(tt,by_type,rng); bi=sample_products(bt,by_type,rng); si=sample_products(st,by_type,rng)
 occ_sets=user_sets(users,'selected_occasions')
 occ_s=np.array([str(rng.choice(list(occ_sets[u]))) if occ_sets[u] and rng.random()<.8 else str(rng.choice(OCCASIONS)) for u in sui]); occ=np.repeat(occ_s,5); outfit_style=rng.choice(STYLES,n); fit=rng.choice(FITS,n)
 cm= np.clip(.58+.10*pref_membership(ui,'preferred_colors',parr['base_colour'][ti])+.08*pref_membership(ui,'preferred_colors',parr['base_colour'][bi])+.05*pref_membership(ui,'preferred_colors',parr['base_colour'][si])-.13*pref_membership(ui,'disliked_colors',parr['base_colour'][ti])-.13*pref_membership(ui,'disliked_colors',parr['base_colour'][bi])-.10*pref_membership(ui,'disliked_colors',parr['base_colour'][si])+rng.normal(0,.09,n),0,1)
 sm=np.clip(.60*pref_membership(ui,'selected_styles',outfit_style)+.38-.18*pref_membership(ui,'disliked_styles',outfit_style)+rng.normal(0,.10,n),0,1)
 fm=np.clip(.48+.37*pref_membership(ui,'selected_fits',fit)+rng.normal(0,.12,n),0,1)
 formal=np.mean(np.vstack([parr['formality'][ti],parr['formality'][bi],parr['formality'][si]]),axis=0); targetf=formality_for_occ(occ); oc=np.clip(1-np.abs(formal-targetf)+rng.normal(0,.08,n),0,1); comfort=np.clip(users.comfort_priority.to_numpy()[ui]*.6+fm*.4+rng.normal(0,.08,n),0,1)
 score=np.clip(.24*sm+.19*cm+.16*fm+.20*oc+.11*comfort+.10*np.clip(1-np.abs(formal-targetf),0,1)+rng.normal(0,.055,n),0,1)
 odf=prof_frame(ui); odf.insert(0,'synthetic_user_id',uid); odf.insert(1,'interaction_id',[f'outfit_int_{i+1:07d}' for i in range(n)]); odf['recommendation_session_id']=sess_ids; odf['outfit_id']=[f'tb_outfit_candidate_{i+1:07d}' for i in range(n)]; odf['target_occasion']=occ; odf['target_formality']=targetf
 for prefix,idx,types in [('top',ti,tt),('bottom',bi,bt),('footwear',si,st)]:
  odf[f'{prefix}_product_id']=parr['product_id'][idx]; odf[f'{prefix}_article_type']=types; odf[f'{prefix}_colour']=parr['base_colour'][idx]; odf[f'{prefix}_style_tag']=parr['style_tag'][idx]
 odf['outfit_style']=outfit_style; odf['outfit_fit']=fit; odf['outfit_formality']=formal; odf['fit_match']=fm; odf['style_match_score']=sm; odf['color_preference_affinity']=cm; odf['occasion_score']=oc; odf['comfort_match']=comfort; odf['hard_occasion_eligible']=1; odf['synthetic_preference_score']=score; odf['relevance_label']=pd.cut(score,[-.001,.25,.45,.65,.82,1.001],labels=[0,1,2,3,4]).astype(int); odf['label_source']='synthetic_preference_heuristic_v1'
 # Preserve the original 55-column outfit-interaction schema and semantics where applicable.
 neutral={'Black','White','Grey','Navy Blue','Beige','Brown','Off White','Cream'}
 def pair_h(a,b): return np.where((a==b),.91,np.where(np.isin(a,list(neutral))|np.isin(b,list(neutral)),.86,.68))
 p1=pair_h(parr['base_colour'][ti],parr['base_colour'][bi]); p2=pair_h(parr['base_colour'][bi],parr['base_colour'][si]); p3=pair_h(parr['base_colour'][ti],parr['base_colour'][si]); harmony=(p1+p2+p3)/3
 odf['top_category']=np.where(np.isin(tt,['Blazers','Jackets','Nehru Jackets','Sweaters','Sweatshirts','Waistcoat']),'Outerwear',np.where(tt=='Dresses','Dresses','Tops'))
 top_sub=[]
 for t in tt: top_sub.append({'Tshirts':'T-Shirts','Tops':'T-Shirts','Kurtas':'Kurta','Kurtis':'Kurta','Sweaters':'Knitwear','Sweatshirts':'Knitwear','Lounge Tshirts':'T-Shirts','Nehru Jackets':'Jackets'}.get(t,t if t in ['Blazers','Jackets','Shirts','Dresses'] else 'Sportswear'))
 odf['top_subcategory']=top_sub; odf['top_color']=np.char.lower(parr['base_colour'][ti].astype(str)); odf['top_pattern']=parr['pattern'][ti]
 odf['bottom_category']='Bottoms'; bottom_sub=[]
 for t in bt: bottom_sub.append({'Jeans':'Jeans','Trousers':'Trousers','Track Pants':'Joggers','Leggings':'Joggers','Shorts':'Chinos','Skirts':'Traditional Bottoms','Patiala':'Traditional Bottoms','Salwar':'Traditional Bottoms','Capris':'Chinos','Jeggings':'Jeans','Tights':'Joggers','Lounge Pants':'Joggers','Lounge Shorts':'Joggers'}.get(t,'Traditional Bottoms'))
 odf['bottom_subcategory']=bottom_sub; odf['bottom_color']=np.char.lower(parr['base_colour'][bi].astype(str)); odf['bottom_pattern']=parr['pattern'][bi]
 odf['shoes_category']='Shoes'; shoe_sub=[]
 for t in st: shoe_sub.append({'Formal Shoes':'Formal Shoes','Heels':'Heels','Sports Shoes':'Sports Shoes','Sports Sandals':'Sports Shoes','Casual Shoes':'Sneakers','Booties':'Traditional Footwear','Flats':'Traditional Footwear','Sandals':'Traditional Footwear','Flip Flops':'Traditional Footwear'}.get(t,'Sneakers'))
 odf['shoes_subcategory']=shoe_sub; odf['shoes_color']=np.char.lower(parr['base_colour'][si].astype(str))
 odf['color_pair_top_bottom']=p1; odf['color_pair_bottom_shoes']=p2; odf['color_pair_top_shoes']=p3; odf['color_harmony_score']=harmony; odf['color_combination']=odf.top_color+'+'+odf.bottom_color+'+'+odf.shoes_color
 nonneutral=~np.isin(np.vstack([parr['base_colour'][ti],parr['base_colour'][bi],parr['base_colour'][si]]).T,list(neutral)); odf['distinct_non_neutral_colors']=nonneutral.sum(axis=1); odf['rule_of_three_penalty']=np.maximum(0,odf['distinct_non_neutral_colors']-3)*.1; odf['formality_delta']=np.abs(formal-targetf)
 # Ensure all columns from the source 55-column schema are present.
 source_schema=Path('data/source/synthetic_outfit_preferences.csv')
 if source_schema.exists():
  original_cols=pd.read_csv(source_schema,nrows=0).columns.tolist()
  for col in original_cols:
   if col not in odf.columns: odf[col]=np.nan
  odf=odf[original_cols+[c for c in odf.columns if c not in original_cols]]
 odf.to_csv(out/'outfit_interactions.csv.gz',index=False,compression='gzip')
 # Product interactions: balanced type sampling ensures all 142 classes occur.
 n=a.product_rows; ui,sess_ids,sui=session_users(n); uid=users.synthetic_user_id.to_numpy()[ui]; types=np.tile(np.array(article_types,dtype=object),int(np.ceil(n/len(article_types))))[:n]; rng.shuffle(types); pi=sample_products(types,by_type,rng)
 cscore=np.clip(.55+.18*pref_membership(ui,'preferred_colors',parr['base_colour'][pi])-.24*pref_membership(ui,'disliked_colors',parr['base_colour'][pi])+rng.normal(0,.12,n),0,1)
 sscore=np.clip(.58+.17*pref_membership(ui,'selected_styles',parr['style_tag'][pi])-.18*pref_membership(ui,'disliked_styles',parr['style_tag'][pi])+rng.normal(0,.12,n),0,1)
 # category affinity uses preferred-category tokens and product role; category labels stay as source taxonomy.
 prefcat=user_sets(users,'preferred_categories'); cat_aff=np.fromiter((.48+(.20 if (parr['master_category'][p] in prefcat[u] or parr['sub_category'][p] in prefcat[u]) else 0)+(.08 if role(types[i]) in ('clothing','footwear','accessory_complement') else 0) for i,(u,p) in enumerate(zip(ui,pi))),dtype=float,count=n); cat_aff=np.clip(cat_aff+rng.normal(0,.13,n),0,1)
 budget=np.array([{'budget':.35,'mid_range':.60,'premium':.82,'luxury':.98}.get(str(x),.6) for x in users.budget_tier.to_numpy()[ui]])
 bmatch=np.clip(1-np.abs(np.log1p(parr['price'][pi])-np.log1p(300+budget*12000))/5+rng.normal(0,.10,n),0,1)
 familiar=users.familiar_vs_new.to_numpy()[ui]; novelty=np.clip(np.array([{'familiar':.85,'balanced':.62,'experimental':.40}.get(str(x),.62) for x in familiar])+rng.normal(0,.12,n),0,1)
 um=np.clip(.65+rng.normal(0,.12,n),0,1); occ_s=np.array([str(rng.choice(list(occ_sets[u]))) if occ_sets[u] else str(rng.choice(OCCASIONS)) for u in sui]); occs=np.repeat(occ_s,5)
 pscore=np.clip(.24*cscore+.22*sscore+.18*cat_aff+.15*bmatch+.10*novelty+.11*um+rng.normal(0,.055,n),0,1)
 pdf=prof_frame(ui); pdf.insert(0,'synthetic_user_id',uid); pdf.insert(1,'interaction_id',[f'product_int_{i+1:07d}' for i in range(n)]); pdf['recommendation_session_id']=sess_ids; pdf['product_id']=parr['product_id'][pi]; pdf['article_type']=types; pdf['recommendation_role']=parr['recommendation_role'][pi]; pdf['product_colour']=parr['base_colour'][pi]; pdf['product_style_tag']=parr['style_tag'][pi]; pdf['product_price']=parr['price'][pi]; pdf['target_occasion']=occs; pdf['style_preference_match']=sscore; pdf['colour_preference_match']=cscore; pdf['category_preference_match']=cat_aff; pdf['budget_match']=bmatch; pdf['novelty_match']=novelty; pdf['usage_match']=um; pdf['synthetic_preference_score']=pscore; pdf['relevance_label']=pd.cut(pscore,[-.001,.25,.45,.65,.82,1.001],labels=[0,1,2,3,4]).astype(int); pdf['label_source']='synthetic_product_preference_heuristic_v1'; pdf.to_csv(out/'product_interactions.csv.gz',index=False,compression='gzip')
 # Outfit-product complements: accessory and grooming candidates only, not unrelated sports/home/electronics products.
 n=a.complement_rows; ui,sess_ids,sui=session_users(n); uid=users.synthetic_user_id.to_numpy()[ui]; tt_s=rng.choice(TOP_TYPES,n//5); bt_s=rng.choice(BOTTOM_TYPES,n//5); st_s=rng.choice(SHOE_TYPES,n//5); tt=np.repeat(tt_s,5); bt=np.repeat(bt_s,5); st=np.repeat(st_s,5); ti=np.repeat(sample_products(tt_s,by_type,rng),5); bi=np.repeat(sample_products(bt_s,by_type,rng),5); si=np.repeat(sample_products(st_s,by_type,rng),5)
 ctype=np.tile(np.array(COMPLEMENT_TYPES,dtype=object),int(np.ceil(n/len(COMPLEMENT_TYPES))))[:n]; rng.shuffle(ctype); ci=sample_products(ctype,by_type,rng)
 occ_s=np.array([str(rng.choice(list(occ_sets[u]))) if occ_sets[u] else str(rng.choice(OCCASIONS)) for u in sui]); occs=np.repeat(occ_s,5); ost=np.repeat(rng.choice(STYLES,n//5),5); outfit_form=np.mean(np.vstack([parr['formality'][ti],parr['formality'][bi],parr['formality'][si]]),axis=0)
 is_care=parr['recommendation_role'][ci]=='personal_care'; ccol=np.clip(.55+.20*((parr['base_colour'][ci]==parr['base_colour'][ti])|(parr['base_colour'][ci]==parr['base_colour'][bi])|(parr['base_colour'][ci]==parr['base_colour'][si])).astype(float)+rng.normal(0,.13,n),0,1); ccol=np.where(is_care,.55,ccol)
 csty=np.clip(.58+.16*(parr['style_tag'][ci]==ost)+rng.normal(0,.12,n),0,1); csty=np.where(is_care,.55,csty)
 cform=np.clip(1-np.abs(parr['formality'][ci]-outfit_form)+rng.normal(0,.10,n),0,1)
 cocc=np.clip(.72+.15*np.isin(occs,['wedding','wedding_reception','business_meeting'])*(parr['recommendation_role'][ci]=='accessory_complement')+rng.normal(0,.12,n),0,1)
 cseason=np.clip(.65+rng.normal(0,.16,n),0,1); rolecomp=np.ones(n); uaff=np.clip(.55+.15*pref_membership(ui,'preferred_colors',parr['base_colour'][ci])-.20*pref_membership(ui,'disliked_colors',parr['base_colour'][ci])+rng.normal(0,.12,n),0,1)
 cscore=np.clip(.20*ccol+.18*csty+.18*cocc+.16*cform+.08*cseason+.10*rolecomp+.10*uaff+rng.normal(0,.06,n),0,1)
 cdf=prof_frame(ui); cdf.insert(0,'synthetic_user_id',uid); cdf.insert(1,'interaction_id',[f'complement_int_{i+1:07d}' for i in range(n)]); cdf['recommendation_session_id']=sess_ids; cdf['outfit_id']=[f'tb_outfit_{i+1:07d}' for i in np.repeat(np.arange(n//5),5)]; cdf['outfit_article_types']=[f'{x}|{y}|{z}' for x,y,z in zip(tt,bt,st)]; cdf['outfit_style']=ost; cdf['outfit_colours']=[f'{x}|{y}|{z}' for x,y,z in zip(parr['base_colour'][ti],parr['base_colour'][bi],parr['base_colour'][si])]; cdf['candidate_product_id']=parr['product_id'][ci]; cdf['article_type']=ctype; cdf['recommendation_role']=parr['recommendation_role'][ci]; cdf['target_occasion']=occs; cdf['colour_compatibility']=ccol; cdf['style_compatibility']=csty; cdf['occasion_compatibility']=cocc; cdf['formality_compatibility']=cform; cdf['season_compatibility']=cseason; cdf['category_role_compatibility']=rolecomp; cdf['user_preference_affinity']=uaff; cdf['synthetic_compatibility_score']=cscore; cdf['relevance_label']=pd.cut(cscore,[-.001,.25,.45,.65,.82,1.001],labels=[0,1,2,3,4]).astype(int); cdf['label_source']='synthetic_outfit_complement_heuristic_v1'; cdf.to_csv(out/'complement_interactions.csv.gz',index=False,compression='gzip')
 # Full exact class mapping + inferred operational role taxonomy.
 tax=[]
 for t in article_types: tax.append({'article_type':t,'master_category':master(t),'sub_category':SUBCAT.get(t,'Accessories'),'recommendation_role':role(t),'outfit_component_eligible':t in TOP_TYPES+BOTTOM_TYPES+SHOE_TYPES,'complement_candidate_eligible':t in COMPLEMENT_TYPES,'standalone_discovery_eligible':t not in FREE})
 Path('taxonomy').mkdir(exist_ok=True); pd.DataFrame(tax).to_csv('taxonomy/article_type_mapping.csv',index=False)
 report={'seed':a.seed,'users':len(users),'article_types_in_source_mapping':len(article_types),'article_types_in_catalogue':int(prod.article_type.nunique()),'catalogue_products':len(prod),'interaction_rows':{'outfit':len(odf),'product':len(pdf),'complement':len(cdf),'total':len(odf)+len(pdf)+len(cdf)},'expected_interaction_rows':500000,'profile_source_rows':len(src),'profile_fields_preserved':PROFILE_COLS,'label_provenance':'Synthetic heuristic targets, not observed customer feedback.','coverage':{'article_types_in_product_catalogue':int(prod.article_type.nunique()),'article_types_missing_from_catalogue':sorted(set(article_types)-set(prod.article_type.unique())),'article_types_in_product_interactions':int(pdf.article_type.nunique()),'complement_candidate_article_types':int(cdf.article_type.nunique())},'files':{}}
 for f in ['users.csv.gz','products.csv.gz','outfit_interactions.csv.gz','product_interactions.csv.gz','complement_interactions.csv.gz']:
  q=out/f; report['files'][f]={'bytes':q.stat().st_size,'sha256':hashlib.sha256(q.read_bytes()).hexdigest()}
 (rep/'generation_report.json').write_text(json.dumps(report,indent=2)); print(json.dumps({k:v for k,v in report.items() if k not in ('files','coverage')},indent=2))
if __name__=='__main__': main()
