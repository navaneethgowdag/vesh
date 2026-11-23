"""
TailorBird Curated Fashion Editorial Knowledge Corpus.
Structured fashion principles, capsule wardrobe frameworks, color harmony rules,
fabric longevity guides, and dress code standards.
Curated for semantic RAG retrieval, citation generation, and grounded advice.
"""

from typing import List, Dict, Any

CURATED_FASHION_DOCUMENTS: List[Dict[str, Any]] = [
    {
        "title": "Capsule Wardrobe Foundations & The 70/30 Principle",
        "category": "capsule_wardrobe",
        "source": "TailorBird Editorial Styling Guild",
        "version": "1.0",
        "summary": "Core structural framework for building an efficient, high-versatility wardrobe.",
        "chunks": [
            {
                "title": "The 70/30 Neutral Foundation Rule",
                "content": (
                    "A timeless, functional wardrobe adheres to the 70/30 principle: 70% of pieces should be "
                    "neutral, high-versatility foundational staples (white, navy, charcoal, black, olive, cream), "
                    "and 30% should be expressive accent pieces (seasonal hues, bold textures, statement patterns). "
                    "Foundational items pair effortlessly across categories, ensuring maximum outfit permutations "
                    "with minimal clutter."
                ),
                "metadata": {
                    "keywords": ["capsule", "foundation", "70/30", "neutrals", "versatility", "staples"],
                    "formality": "all",
                    "category": "capsule_wardrobe",
                },
            },
            {
                "title": "The Rule of 3s for Garment Versatility",
                "content": (
                    "Before acquiring or prioritizing any new wardrobe addition, apply the Rule of 3s: a new piece "
                    "must be able to pair cleanly with at least three distinct existing garments in your closet, and "
                    "support at least two different dress codes (e.g. smart casual and weekend casual). If a garment "
                    "only works in a single rigid combination, it creates an orphan piece rather than closing a genuine wardrobe gap."
                ),
                "metadata": {
                    "keywords": ["rule of 3s", "versatility", "pairing", "shopping criteria", "combinations"],
                    "formality": "all",
                    "category": "capsule_wardrobe",
                },
            },
            {
                "title": "Optimal Category Ratios in Capsule Planning",
                "content": (
                    "For optimal rotation without laundry bottlenecks, an intentional capsule maintains a 3:1 ratio "
                    "of tops to bottoms (e.g. 9 tops to 3 bottoms yields 27 unique basic pairings). Add 2 versatile "
                    "layering pieces (blazer, cardigan, overshirt) and 2 footwear pairs (one casual sneaker, one polished shoe) "
                    "to multiply total viable outfits to over 50 without overfilling storage."
                ),
                "metadata": {
                    "keywords": ["ratios", "tops", "bottoms", "layering", "footwear", "capsule rotation"],
                    "formality": "all",
                    "category": "capsule_wardrobe",
                },
            },
        ],
    },
    {
        "title": "Dress Codes and Occasion-Specific Styling",
        "category": "dress_codes",
        "source": "Modern Wardrobe Protocol Standard",
        "version": "1.0",
        "summary": "Rules and boundaries for black tie, business formal, smart casual, and elevated daily wear.",
        "chunks": [
            {
                "title": "The Smart Casual Spectrum and Hybrid Work",
                "content": (
                    "Smart casual is anchored by intentional contrast: pairing tailored structure with relaxed elements. "
                    "Key combinations include an unstructured wool or linen blazer over a clean knit tee or Oxford shirt, "
                    "paired with tailored chinos or dark selvedge denim, completed with minimalist leather sneakers or suede loafers. "
                    "Avoid distressed fabrics, athletic logos, and overly formal silk ties."
                ),
                "metadata": {
                    "keywords": ["smart casual", "hybrid work", "blazer", "chinos", "loafers", "oxford"],
                    "formality": "smart_casual",
                    "category": "dress_codes",
                },
            },
            {
                "title": "Business Formal vs Business Casual Standards",
                "content": (
                    "Business formal mandates matching tailored suiting in navy, charcoal, or dark grey, accompanied by "
                    "a pressed woven dress shirt and formal leather dress shoes (Oxfords or Derbies). Business casual "
                    "relaxes the full suit requirement, welcoming tailored trousers, sport coats, fine gauge merino sweaters, "
                    "and monk straps or dress loafers, while still prohibiting casual denim and athletic wear."
                ),
                "metadata": {
                    "keywords": ["business formal", "business casual", "suiting", "oxford", "derby", "trousers"],
                    "formality": "formal",
                    "category": "dress_codes",
                },
            },
            {
                "title": "Occasion Footwear Harmony Rules",
                "content": (
                    "Footwear anchors the formality of the entire silhouette. A tailored suit paired with pristine white "
                    "minimalist leather sneakers dials formality down to contemporary creative business. Conversely, pairing "
                    "chinos and an Oxford shirt with polished dark leather loafers immediately elevates the look to boardroom "
                    "readiness. Wearing athletic gym shoes with tailored trousers creates discordant visual tension."
                ),
                "metadata": {
                    "keywords": ["footwear", "shoes", "sneakers", "loafers", "formality anchor"],
                    "formality": "all",
                    "category": "dress_codes",
                },
            },
            {
                "title": "Traditional and Festive Attire Coordination",
                "content": (
                    "Traditional and ethnic attire (such as silk kurtas, bandhgalas, sherwanis, or festive sarees) require "
                    "culturally coherent accessories and footwear. Structured ethnic silhouettes coordinate best with handcrafted "
                    "leather juttis, mojaris, or embellished block heels. Pairing modern athletic footwear or informal western shoes "
                    "with ceremonial ethnic wear undermines the craftsmanship and cultural aesthetic of the ensemble."
                ),
                "metadata": {
                    "keywords": ["ethnic", "traditional", "festive", "kurta", "saree", "mojari", "jutti"],
                    "formality": "formal",
                    "category": "dress_codes",
                },
            },
        ],
    },
    {
        "title": "Color Coordination, Harmony, and Contrast Principles",
        "category": "color_theory",
        "source": "TailorBird Color Architecture",
        "version": "1.0",
        "summary": "Color matching methodologies: monochromatic, complementary, and neutral anchor systems.",
        "chunks": [
            {
                "title": "Neutral Anchoring: Navy, Charcoal, Olive, and Camel",
                "content": (
                    "True neutral anchors serve as the visual baseline of any outfit. Navy, charcoal, olive green, "
                    "camel, and ecru provide depth without competing for attention. An outfit should rarely feature "
                    "more than one high-chroma accent color at a time; ground the primary pieces in neutral anchors "
                    "and let the accent express itself through an overshirt, knit, pocket square, or accessory."
                ),
                "metadata": {
                    "keywords": ["neutral anchors", "navy", "charcoal", "olive", "color balance"],
                    "formality": "all",
                    "category": "color_theory",
                },
            },
            {
                "title": "Tonal Layering and Monochromatic Elegance",
                "content": (
                    "Monochromatic dressing succeeds through variation in texture and shade rather than exact color matching. "
                    "Layering varying depths of the same color family (e.g. midnight navy overcoat, indigo knit, and washed "
                    "navy trousers) creates elongation and sophisticated subtlety. Mix fabric textures—such as coarse wool with "
                    "smooth cotton or ribbed knit—to prevent the silhouette from appearing flat or uniform."
                ),
                "metadata": {
                    "keywords": ["monochromatic", "tonal dressing", "texture", "layering", "shades"],
                    "formality": "all",
                    "category": "color_theory",
                },
            },
            {
                "title": "Skin Undertone Harmony and Contrast",
                "content": (
                    "Cool skin undertones (pink, blue, or violet hues) are flattered by silver, charcoal, pure white, "
                    "navy, and jewel tones (emerald, sapphire). Warm undertones (golden, peach, olive) glow with earthy "
                    "neutrals: camel, warm cream, rust, terracotta, olive, and khaki. Neutral undertones enjoy broad versatility "
                    "across both cool and warm palettes."
                ),
                "metadata": {
                    "keywords": ["skin undertone", "warm", "cool", "earthy", "jewel tones"],
                    "formality": "all",
                    "category": "color_theory",
                },
            },
        ],
    },
    {
        "title": "Fabric Selection, Longevity, and Seasonal Layering",
        "category": "fabric_care",
        "source": "Textile Guild Standards",
        "version": "1.0",
        "summary": "Material characteristics, thermal regulation, drape, and garment lifespan optimization.",
        "chunks": [
            {
                "title": "Natural Fibers vs Synthetics: Breathability and Drape",
                "content": (
                    "High-grade natural fibers (long-staple cotton, merino wool, linen, and silk) regulate body temperature, "
                    "resist odor retention, and drape naturally along body contours. For longevity and comfort, everyday foundational "
                    "tops should feature at least 95% natural cotton or linen, while winter tailoring relies on 100% worsted or "
                    "flannel wool. Synthetic blends (with 2-3% elastane) are appropriate solely for stretch in slim trousers."
                ),
                "metadata": {
                    "keywords": ["fabrics", "cotton", "merino wool", "linen", "breathability", "natural fibers"],
                    "formality": "all",
                    "category": "fabric_care",
                },
            },
            {
                "title": "Trans-seasonal Layering with Midweight Fabrics",
                "content": (
                    "To transition smoothly between temperature fluctuations, incorporate midweight layering pieces: "
                    "cotton-twill overshirts, unlined wool-blend blazers, and fine-gauge merino wool cardigans. "
                    "These garments layer comfortably beneath heavy winter coats while remaining stylish outer layers "
                    "during spring and autumn, doubling their annual wear utility."
                ),
                "metadata": {
                    "keywords": ["layering", "overshirt", "merino", "trans-seasonal", "versatility"],
                    "formality": "all",
                    "category": "fabric_care",
                },
            },
            {
                "title": "Cost-Per-Wear Calculus and Quality Investment",
                "content": (
                    "True clothing cost is calculated as Purchase Price divided by Total Lifetime Wears (CPW). A $180 "
                    "tailored navy blazer worn 120 times over 3 years costs $1.50 per wear, whereas a $35 fast-fashion trend "
                    "top worn twice costs $17.50 per wear. Wardrobe gap investments should prioritize high-frequency staples "
                    "with durable stitching, robust seams, and high-quality natural yarns."
                ),
                "metadata": {
                    "keywords": ["cost per wear", "CPW", "investment", "longevity", "smart purchasing"],
                    "formality": "all",
                    "category": "fabric_care",
                },
            },
        ],
    },
    {
        "title": "Smart Wardrobe Acquisition & Purchase Discipline",
        "category": "shopping_principles",
        "source": "TailorBird Conscious Discovery Guild",
        "version": "1.0",
        "summary": "Systematic evaluation frameworks to prevent impulse buying and close genuine wardrobe gaps.",
        "chunks": [
            {
                "title": "The High-ROI Wardrobe Gap Hierarchy",
                "content": (
                    "When building or refining a wardrobe, acquire in order of systematic return on investment: "
                    "1. Everyday Bottoms (2-3 versatile trousers/jeans that unlock every top); "
                    "2. Foundational Tops (neutral shirts and quality tees); "
                    "3. Structural Layering (1 tailored blazer, 1 casual jacket); "
                    "4. Essential Footwear (1 clean sneaker, 1 dress shoe); "
                    "5. Accent and Statement pieces. Never purchase accent pieces when foundation categories remain unfulfilled."
                ),
                "metadata": {
                    "keywords": ["acquisition hierarchy", "ROI", "bottoms", "tops", "layering", "order of purchase"],
                    "formality": "all",
                    "category": "shopping_principles",
                },
            },
            {
                "title": "Silhouette Balance and Proportion Rules",
                "content": (
                    "Flattering outfits balance volume and silhouette proportions. A fitted or structured top pairs "
                    "naturally with relaxed-fit or straight-leg trousers. Conversely, an oversized chunky knit or relaxed "
                    "overshirt is best grounded by tapered or slim-tailored bottoms. Wearing loose, unstructured garments "
                    "on both top and bottom can diminish posture, while overly tight pieces top and bottom restrict comfort and movement."
                ),
                "metadata": {
                    "keywords": ["silhouette", "proportions", "balance", "tailoring", "styling"],
                    "formality": "all",
                    "category": "shopping_principles",
                },
            },
        ],
    },
]
