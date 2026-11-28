from .recommender import OutfitRanker

if __name__=="__main__":
    candidates=[
      {
        "top":{"article_type":"Shirt","season":"All Seasons","usage":["Casual","Smart Casual","Formal"],"color":"White","pattern":"Solid"},
        "bottom":{"article_type":"Trousers","season":"All Seasons","usage":["Formal","Smart Casual"],"color":"Navy","pattern":"Solid"},
        "footwear":{"article_type":"Loafers","season":"All Seasons","usage":["Formal","Smart Casual"],"color":"Brown","pattern":"Solid"},
        "outerwear":None
      },
      {
        "top":{"article_type":"Hoodie","season":"Winter","usage":["Casual","Sports"],"color":"Red","pattern":"Printed"},
        "bottom":{"article_type":"Shorts","season":"Summer","usage":["Casual","Sports"],"color":"Yellow","pattern":"Checked"},
        "footwear":{"article_type":"Sports Shoes","season":"All Seasons","usage":["Sports","Casual"],"color":"Blue","pattern":"Solid"},
        "outerwear":None
      }
    ]
    context={"occasion":"Smart Casual","season":"Autumn","weather":"Mild",
             "preferred_style":"Minimal","preferred_colors":["Neutral"],
             "disliked_colors":[],"comfort_preference":"Balanced"}
    ranker=OutfitRanker()
    for item in ranker.rank_candidates(candidates,context):
        print(item["predicted_score"],item["candidate"])
