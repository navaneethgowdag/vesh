import argparse, json, random
from pathlib import Path
import numpy as np
import pandas as pd
from .schema import *

SEASON_BY_WEATHER = {"Hot":"Summer", "Mild":"Spring", "Cold":"Winter", "Rainy":"All Seasons"}
NEUTRALS = {"White","Black","Navy","Grey","Beige"}
EARTHY = {"Beige","Brown","Olive","Green"}
COOL = {"Navy","Blue","Grey","Purple"}
WARM = {"Red","Pink","Yellow","Brown"}

def choose_usage(rng):
    primary = rng.choice(USAGES)
    vals = {primary}
    # Simulate legitimate multi-purpose garments, but not every item is universal.
    if primary in ("Casual", "Smart Casual") and rng.random() < .38:
        vals.add(rng.choice(["Casual","Smart Casual","Formal"]))
    if primary == "Formal" and rng.random() < .22:
        vals.add("Smart Casual")
    if primary == "Ethnic" and rng.random() < .15:
        vals.add("Party")
    if primary == "Sports" and rng.random() < .12:
        vals.add("Casual")
    return sorted(vals)

def make_item(rng, role):
    choices = {"top":TOPS, "bottom":BOTTOMS, "footwear":FOOTWEAR, "outerwear":OUTERWEAR}[role]
    article = rng.choice(choices)
    season = rng.choices(SEASONS, weights=[.22,.22,.16,.12,.12,.16])[0]
    usage = choose_usage(rng)
    color = rng.choice(COLORS)
    pattern = rng.choices(PATTERNS, weights=[.43,.10,.09,.16,.06,.06,.04,.04,.02])[0]
    return {"article_type":article, "season":season, "usage":usage, "color":color, "pattern":pattern}

def color_score(colors):
    a,b = colors[0], colors[1]
    if a == b: return .42
    if a in NEUTRALS or b in NEUTRALS: return .91
    if (a in EARTHY and b in EARTHY) or (a in COOL and b in COOL) or (a in WARM and b in WARM): return .78
    return .56

def item_season_score(item, season):
    if item["season"] == "All Seasons": return .95
    if item["season"] == "Unknown": return .60
    if season == "Unknown": return .70
    return .95 if item["season"] == season else .28

def usage_score(items, occasion):
    scores=[]
    for it in items:
        u=set(it["usage"])
        scores.append(1.0 if occasion in u else (.65 if ("Casual" in u and occasion=="Smart Casual") else .25))
    return float(np.mean(scores))

def compatibility(items, occasion):
    articles=[i["article_type"] for i in items]
    score=.82
    if occasion=="Formal":
        if any(x in ["T-Shirt","Hoodie","Shorts","Sports Shoes"] for x in articles): score-=.35
        if any(x in ["Shirt","Blouse","Trousers","Chinos","Formal Shoes","Loafers","Blazer"] for x in articles): score+=.10
    elif occasion=="Sports":
        if any(x in ["Formal Shoes","Loafers","Blazer","Coat"] for x in articles): score-=.35
        if any(x in ["Sports Shoes","T-Shirt","Shorts","Hoodie"] for x in articles): score+=.12
    elif occasion=="Ethnic":
        if any(x in ["Kurta","Ethnic Bottom"] for x in articles): score+=.16
    elif occasion=="Party":
        if any(x in ["Blouse","Shirt","Skirt","Boots","Blazer"] for x in articles): score+=.06
    return float(np.clip(score,0,1))

def target_for(row):
    items=[row["top"],row["bottom"],row["footwear"]]
    if row["outerwear"] is not None: items.append(row["outerwear"])
    occ=row["occasion"]
    o=usage_score(items,occ)
    g=compatibility(items,occ)
    s=float(np.mean([item_season_score(i,row["season"]) for i in items]))
    c=color_score([row["top"]["color"],row["bottom"]["color"]])
    if row["preferred_style"]=="Minimal":
        p=.92 if all(i["pattern"]=="Solid" for i in items) else .65
    elif row["preferred_style"]=="Sporty":
        p=.90 if any(i["article_type"] in ["Sports Shoes","Hoodie","Shorts"] for i in items) else .62
    elif row["preferred_style"]=="Traditional":
        p=.92 if any(i["article_type"] in ["Kurta","Ethnic Bottom"] for i in items) else .60
    else:
        p=.78
    if row["comfort_preference"]=="Comfort" and any(i["article_type"] in ["Trousers","Formal Shoes","Blazer"] for i in items): p-=.08
    if row["weather"]=="Cold" and not any(i["article_type"] in OUTERWEAR for i in items): s-=.12
    if row["weather"]=="Hot" and any(i["article_type"] in ["Coat","Sweater","Hoodie"] for i in items): s-=.18
    # Diversity is a synthetic candidate-level prior, not a real history signal.
    d=.72
    noise=np.random.normal(0,.035)
    return float(np.clip(.35*o+.25*g+.15*s+.10*c+.10*p+.05*d+noise,0,1))

def flatten_item(prefix, item):
    return {
        f"{prefix}_article_type":item["article_type"],
        f"{prefix}_season":item["season"],
        f"{prefix}_usage":"|".join(item["usage"]),
        f"{prefix}_color":item["color"],
        f"{prefix}_pattern":item["pattern"],
    }

def generate(rows, seed, out):
    random.seed(seed); np.random.seed(seed)
    rng=random
    records=[]
    for idx in range(rows):
        row={
            "top":make_item(rng,"top"),
            "bottom":make_item(rng,"bottom"),
            "footwear":make_item(rng,"footwear"),
            "outerwear":make_item(rng,"outerwear") if rng.random()<.48 else None,
            "occasion":rng.choice(OCCASIONS),
            "season":rng.choice(["All Seasons","Summer","Winter","Spring","Autumn"]),
            "weather":rng.choice(WEATHERS),
            "preferred_style":rng.choice(STYLES),
            "comfort_preference":rng.choice(COMFORTS),
        }
        rec={"example_id":idx}
        for role in ("top","bottom","footwear"):
            rec.update(flatten_item(role,row[role]))
        rec.update(flatten_item("outerwear",row["outerwear"]) if row["outerwear"] else {
            "outerwear_article_type":"None","outerwear_season":"Unknown",
            "outerwear_usage":"","outerwear_color":"None","outerwear_pattern":"Unknown"})
        for k in ("occasion","season","weather","preferred_style","comfort_preference"):
            rec[k]=row[k]
        rec["has_outerwear"]=int(row["outerwear"] is not None)
        rec["target_score"]=target_for(row)
        records.append(rec)
    df=pd.DataFrame.from_records(records)
    out.parent.mkdir(parents=True,exist_ok=True)
    df.to_csv(out,index=False)
    return df

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--rows",type=int,default=100000)
    ap.add_argument("--seed",type=int,default=42)
    ap.add_argument("--output",default="data/synthetic_outfits.csv")
    args=ap.parse_args()
    df=generate(args.rows,args.seed,Path(args.output))
    meta={"rows":len(df),"seed":args.seed,"target":"target_score","synthetic":True,
          "warning":"Targets are generated by heuristic rules; metrics do not establish real-world recommendation quality."}
    Path("data/dataset_metadata.json").write_text(json.dumps(meta,indent=2))
    print(f"Generated {len(df):,} synthetic outfit candidates at {args.output}")
if __name__=="__main__": main()
