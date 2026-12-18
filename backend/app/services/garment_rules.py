"""Wardrobe constraints independent of the image and ranking models."""

import re
from collections import defaultdict
from itertools import product, islice, zip_longest

from app.core.taxonomy import normalize_occasion

SPECIAL = {
    "wedding",
    "wedding_reception",
    "engagement",
    "gala",
    "festival",
    "cultural_event",
}
WORK = {
    "office",
    "business_meeting",
    "presentation",
    "interview",
    "conference",
    "professional_event",
}
ACTIVE = {"sports", "gym", "running"}
FORMAL = WORK | SPECIAL | {"formal_event", "solemn_memorial"}
MODEL_LABELS = {
    **dict.fromkeys(WORK | {"formal_event", "gala", "solemn_memorial"}, "Formal"),
    **dict.fromkeys(SPECIAL - {"gala"}, "Ethnic"),
    **dict.fromkeys(ACTIVE, "Sports"),
    **dict.fromkeys({"party", "birthday", "date"}, "Party"),
    **dict.fromkeys({"casual_outing", "dinner", "family_gathering"}, "Smart Casual"),
}


def occasion_id(value):
    definition = normalize_occasion(value)
    return definition.id if definition else str(value or "").lower().strip()


def details(item):
    vector = getattr(getattr(item, "analysis", None), "feature_vector", None) or {}
    values = vector.get("verified_attributes") if isinstance(vector, dict) else None
    info = values.get("category_specific") if isinstance(values, dict) else None
    return info if isinstance(info, dict) else {}


def clean(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


# Most specific articles precede broader classes (e.g. dress shoes before dress).
RULES = [
    (role, re.compile(r"\b(?:" + pattern + r")s?\b"))
    for role, pattern in [
        ("western_top", "oxford shirt|dress shirt"),
        (
            "footwear",
            "footwear|shoe|sneaker|loafer|boot|sandal|heel|flat|mojari|mojri|jutti|oxford|derby|trainer|slipper|flip flop|pump|ballerina",
        ),
        (
            "accessory",
            "perfume|umbrella|watch|watches|belt|tie|necktie|cufflink|pocket square|bag|handbag|backpack|earring|jewelry|jewellery|necklace|bracelet|scarf|glove|sunglasses|hat|cap|accessory|accessories|wristband|headband",
        ),
        (
            "outerwear",
            "blazer|jacket|coat|overcoat|cardigan|raincoat|windbreaker|outerwear",
        ),
        ("indian_blouse", "saree blouse|sari blouse|lehenga blouse|choli"),
        ("indian_dupatta", "dupatta"),
        ("petticoat", "petticoat"),
        ("unknown", "night suit|swim suit|bathing suit|body suit"),
        (
            "set",
            "uniform set|scrub set|scrubs|suit|pantsuit|pant suit|tracksuit|track suit|co ord|coord|kurta pajama set|kurta pyjama set|kurta set|salwar kameez set|lehenga set|sharara set|indo western set|anarkali set|ethnic set",
        ),
        ("indian_saree", "saree|sari"),
        ("indian_lehenga", "lehenga|lehnga"),
        ("indian_sherwani", "sherwani|bandhgala"),
        ("indian_kurti", "kurti|kameez|anarkali"),
        ("indian_kurta", "kurta"),
        (
            "indian_bottom",
            "dhoti|salwar|sharara|churidar|pajama|pyjama|patiala|ethnic bottom",
        ),
        (
            "western_top",
            "uniform shirt|scrub top|dress shirt|t shirt|tshirt|shirt|tee|polo|blouse|top|topwear|tunic|sweater|sweatshirt|hoodie|tank|jersey|pullover|inner top",
        ),
        (
            "western_bottom",
            "jean|trouser|pant|trackpant|bottom|bottomwear|chino|short|skirt|legging|jogger|palazzo|tights",
        ),
        ("western_dress", "dress|dresses|gown|jumpsuit|romper|one piece|full body"),
    ]
]


def role(item):
    choice = details(item).get("structure")
    if isinstance(choice, str) and choice in {
        "set",
        "western_dress",
        "western_top",
        "western_bottom",
        "outerwear",
    }:
        return choice
    for field in ("article_type", "subcategory", "name", "category", "master_category"):
        label = clean(getattr(item, field, None))
        if (
            label in ("topwear", "bottomwear", "apparel", "accessories")
            and field == "subcategory"
        ):
            continue
        for key, pattern in RULES:
            if pattern.search(label):
                if key == "set" and choice == "individual":
                    continue
                return key
    return "unknown"


ROTATION = {
    "set": "one_piece",
    "western_dress": "one_piece",
    "western_top": "primary_top",
    "western_bottom": "primary_bottom",
    "indian_bottom": "primary_bottom",
    "indian_kurta": "primary_top",
    "indian_kurti": "primary_top",
    "indian_sherwani": "primary_top",
    "indian_saree": "one_piece",
    "indian_lehenga": "primary_bottom",
    "indian_blouse": "primary_top",
    "indian_dupatta": "accessory",
    "accessory": "accessory",
    "footwear": "footwear",
    "outerwear": "reusable_layer",
}


def label(item):
    return clean(
        getattr(item, "article_type", None)
        or getattr(item, "subcategory", None)
        or getattr(item, "name", "")
    )


def ready(item, vault):
    return (
        bool(getattr(item, "is_vault_item", False)) == vault
        and not getattr(item, "deleted_at", None)
        and not getattr(item, "is_deleted", False)
        and getattr(item, "is_available", True) is not False
        and getattr(item, "is_finalized", True)
        and not getattr(item, "review_required", False)
        and getattr(item, "processing_status", "completed")
        not in {
            "queued",
            "processing",
            "failed",
            "ready_for_review",
            "manual_review_required",
            "predictions_ready",
        }
        and (
            getattr(item, "reserved_status", None) not in {"in_care", "reserved"}
            or (
                vault
                and item.reserved_status == "reserved"
                and {
                    **(getattr(item, "provenance", None) or {}),
                    **(getattr(item, "attribute_provenance", None) or {}),
                }.get("reserved_status")
                != "user_confirmed"
            )
        )
    )


def suitable(item, occasion):
    occ = occasion_id(occasion)
    allowed = {occasion_id(x) for x in getattr(item, "suitable_occasions", []) or []}
    explicit = {
        **(getattr(item, "provenance", None) or {}),
        **(getattr(item, "attribute_provenance", None) or {}),
    }.get("suitable_occasions")
    if allowed and explicit in {"user_confirmed", "manually_entered"}:
        return occ in allowed
    text = label(item)
    if (
        occ in FORMAL
        and (getattr(item, "vault_data", None) or {}).get("occasion_suitability_status")
        == "unknown"
        and not allowed
    ):
        return False
    if occ in FORMAL and re.search(
        r"\b(flip flop|shorts|track pants|tracksuit|joggers|slippers|hoodie|gym|sports|t shirt|tshirt)\b",
        text,
    ):
        return False
    if occ not in ACTIVE and allowed and allowed <= ACTIVE:
        return False
    if occ in ACTIVE and role(item) != "accessory":
        if allowed and not allowed.intersection(ACTIVE):
            return False
        return bool(
            re.search(
                r"sport|athletic|gym|running|sneaker|trainer|shorts|track|legging|jersey|jogger|t shirt|tshirt|tank|sweat",
                text,
            )
            or occ in allowed
        )
    return True


def requirements(item):
    kind = role(item)
    included = details(item).get("included_components") or []
    included = (
        {v for v in included if v in ("indian_blouse", "indian_dupatta")}
        if isinstance(included, list)
        else set()
    )
    slots = {
        "set": [],
        "western_dress": [],
        "western_top": ["western_bottom"],
        "indian_kurta": ["indian_bottom|western_bottom"],
        "indian_kurti": ["indian_bottom|western_bottom"],
        "indian_sherwani": ["indian_bottom"],
        "indian_saree": ["indian_blouse"],
        "indian_lehenga": ["indian_blouse", "indian_dupatta"],
    }.get(kind)
    if slots is None:
        return None
    if kind == "western_top" and re.search(
        r"\b(traditional|ethnic) shirts?\b", label(item)
    ):
        slots = ["western_bottom|indian_bottom"]
    return [s for s in slots if s not in included] + ["footwear"]


def choices(pool, slot):
    return [i for r in slot.split("|") for i in pool.get(r, [])]


def candidate_pool(items, excluded, avoided, preferred, recent, locked, profile):
    """Apply hard constraints before bounded search, including optional pieces."""
    blocked = {color(c) for c in avoided or () if c.strip()}
    wet = profile.get("rainwear_action") == "recommended"

    def priority(i):
        return (
            i.id != locked,
            i.id not in preferred,
            wet and details(i).get("water_resistant") is not True,
            i.id in recent,
        )

    return sorted(
        (
            i
            for i in items
            if i.id not in excluded
            and not blocked.intersection(
                {color(i.color), color(getattr(i, "secondary_color", None))}
            )
        ),
        key=priority,
    )


def _combinations(anchor, options, footwear):
    # Shift shoes across successive bottoms without duplicating any combination.
    if footwear and len(options) > 1:
        shoes = options[-1]
        for offset in range(len(shoes)):
            for j, parts in enumerate(product(*options[:-1])):
                yield [anchor, *parts, shoes[(offset + j) % len(shoes)]]
        return
    for reversed_slots in product(*reversed(options)):
        yield [anchor, *reversed(reversed_slots)]


def assemble(items, limit=240, *, allow_partial=False):
    """Bounded round-robin across anchors, including rare structures."""
    pool = defaultdict(list)
    for item in items:
        pool[role(item)].append(item)
    streams, gaps = [], []
    for anchor in items:
        slots = requirements(anchor)
        if slots is None:
            continue
        if allow_partial and len(slots) > 1 and not pool["footwear"]:
            slots = slots[:-1]
        options = [choices(pool, slot) for slot in slots]
        missing = [s.split("|")[0] for s, values in zip(slots, options) if not values]
        if missing:
            gaps.append(missing)
        else:
            # Rotate through bottoms before repeating one with every pair of shoes.
            streams.append(_combinations(anchor, options, slots[-1] == "footwear"))
    combos = (list(row) for group in zip_longest(*streams) for row in group if row)
    default = ["top or one-piece"]
    if not pool["western_bottom"] and not pool["indian_bottom"]:
        default.append("bottom")
    if not pool["footwear"]:
        default.append("footwear")
    return list(islice(combos, limit)), (
        [] if streams else min(gaps, key=len, default=default)
    )


def complete(items, *, allow_partial=False):
    if len({i.id for i in items}) != len(items):
        return False
    base = [i for i in items if role(i) not in {"outerwear", "accessory"}]
    if sum(role(i) == "outerwear" for i in items) > 1:
        return False
    combos, _ = assemble(base, allow_partial=allow_partial)
    return any(len(combo) == len(base) for combo in combos)


def model_supported(items):
    return len(items) in (3, 4) and sorted(
        role(i) for i in items if role(i) != "outerwear"
    ) == ["footwear", "western_bottom", "western_top"]


def extras(items, occasion, profile, outfit):
    occ = occasion_id(occasion)
    keys = []
    if profile.get("umbrella_action") == "recommended":
        keys.append("umbrella")
    if profile.get("sunglasses_action") == "recommended":
        keys += ["sunglass", "hat"]
    if profile.get("needs_warm_outerwear"):
        keys += ["scarf", "glove"]
    if occ in ACTIVE:
        keys += ["wristband", "headband"]
    elif occ in SPECIAL or occ in {"party", "date"}:
        keys += ["jewel", "earring", "necklace", "bracelet", "handbag"]
    elif occ in WORK or occ == "formal_event":
        if any("suit" in label(i) or "shirt" in label(i) for i in outfit):
            keys += ["tie", "cufflink", "pocket square"]
        if any(role(i) == "western_bottom" for i in outfit):
            keys.append("belt")
    keys.append("watch")
    picked = []
    for key in keys:
        match = next(
            (
                i
                for i in items
                if role(i) == "accessory"
                and key in label(i)
                and i not in picked
                and suitable(i, occasion)
            ),
            None,
        )
        if match:
            picked.append(match)
        if len(picked) == 2:
            break
    return picked


def gap_message(slots):
    names = [
        s.replace("indian_", "").replace("western_", "").replace("_", " ")
        for s in slots
    ]
    return "Missing compatible pieces: " + ", ".join(names) + "."


def activity_window(event, target_time=None, routine_range=None):
    when = str(target_time or "").strip().lower()
    windows = {
        "morning": (6, 11),
        "afternoon": (12, 17),
        "evening": (17, 22),
        "night": (20, 23),
    }
    if when in windows:
        return windows[when]
    if re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", when):
        hour = int(when.split(":")[0])
        return (hour, min(23, hour + 3))
    start, end = getattr(event, "start_time", None), getattr(event, "end_time", None)
    if not start:
        match = re.fullmatch(
            r"([01]?\d|2[0-3]):[0-5]\d\s*[-–]\s*([01]?\d|2[0-3]):[0-5]\d",
            str(routine_range or "").strip(),
        )
        if match:
            first, last = map(int, match.groups())
            if last > first:
                return first, last
        return (6, 22)
    return (
        start.hour,
        end.hour if end and end.hour >= start.hour else min(23, start.hour + 3),
    )


def with_layer(outfit, pool, profile):
    layer = choose_layer(pool, profile)
    return [*outfit[:-1], layer, outfit[-1]] if layer else outfit


def choose_layer(pool, profile):
    wet = profile.get("rainwear_action") == "recommended"
    cold = profile.get("needs_warm_outerwear")
    if not (wet or cold or profile.get("needs_removable_layer")):
        return None
    layers = [
        i
        for i in pool
        if role(i) == "outerwear"
        and not (
            profile.get("avoid_heavy_layers") and details(i).get("weight") == "heavy"
        )
        and (not wet or details(i).get("water_resistant") is True or cold)
    ]
    if not layers:
        return None

    def priority(i):
        return (
            wet and details(i).get("water_resistant") is True,
            details(i).get("weight") == ("heavy" if cold else "light"),
        )

    return max(layers, key=priority)


def color(value):
    name = clean(value)
    return {
        "grey": "gray",
        "navy blue": "navy",
        "off white": "white",
        "charcoal grey": "charcoal",
        "olive green": "olive",
    }.get(name, name)


def related(a, b):
    wheel = ["red", "orange", "yellow", "green", "teal", "blue", "purple", "pink"]
    if a not in wheel or b not in wheel:
        return False
    distance = abs(wheel.index(a) - wheel.index(b))
    return distance in (1, 4, 7)


def adjustment(items, profile, occasion):
    """Small bounded preferences on the same 0..1 scale as compatibility."""
    patterns = {clean(getattr(i, "pattern", "")) for i in items} - {
        "",
        "solid",
        "plain",
        "unknown",
    }
    occ = occasion_id(occasion)
    score = -min(0.12, max(0, len(patterns) - 1) * (0.08 if occ in FORMAL else 0.04))
    for item in items:
        info = details(item)
        if profile.get("avoid_heavy_layers") and info.get("weight") == "heavy":
            score -= 0.12
        if role(item) == "footwear":
            if (
                profile.get("model_weather_label") == "Rainy"
                and info.get("water_resistant") is True
            ):
                score += 0.08
            if any(role(i).startswith("indian_") for i in items) and re.search(
                "mojari|jutti|mojri", label(item)
            ):
                score += 0.06
        if occ in WORK and color(getattr(item, "color", "")) in {
            "navy",
            "gray",
            "black",
            "white",
        }:
            score += 0.01
        if occ in (getattr(item, "suitable_occasions", None) or []):
            score += 0.02
    return max(-0.2, min(0.16, score))


def vault_scope(group, include_luxury=False):
    if not group:
        return bool(include_luxury)
    return group.strip().lower() in {"luxury_special", "luxury_vault", "luxury"}


def office_pool(items, pref, dress_code):
    """Require evidence for nonstandard office pieces instead of using them for variety."""
    if pref is None and not dress_code:
        return items
    code = clean(dress_code)
    strict = code in {"formal", "business formal", "business casual"}
    uniform = "uniform" in code or "scrubs" in code
    styles = {clean(s) for s in getattr(pref, "preferred_styles", None) or []}
    traditional = (
        bool(styles & {"traditional indian", "traditional", "ethnic"})
        or code == "festive"
    )
    accepted = []
    for item in items:
        kind = role(item)
        text = label(item)
        tags = {occasion_id(x) for x in getattr(item, "suitable_occasions", None) or []}
        source = (getattr(item, "attribute_provenance", None) or {}).get(
            "suitable_occasions"
        ) or (getattr(item, "provenance", None) or {}).get("suitable_occasions")
        confirmed = source in {"user_confirmed", "manually_entered"} and bool(
            tags & WORK
        )
        if confirmed:
            accepted.append(item)
            continue
        if uniform and kind not in {"footwear", "accessory", "outerwear"}:
            if not re.search(r"\b(uniforms?|scrubs?)\b", text):
                continue
        if kind.startswith("indian_") or (
            kind == "set"
            and re.search(
                r"kurta|ethnic|salwar|lehenga|sharara|anarkali|indo western", text
            )
        ):
            if not traditional or re.search("lehenga|sherwani|dhoti", text):
                continue
        if (
            kind == "western_dress"
            and pref is not None
            and not (re.search("office|business|sheath|shirt dress", text))
        ):
            continue
        if re.search(
            r"\b(gowns?|sandals?|flip flops?|slippers?|tracksuits?|joggers?|shorts?|hoodies?|sports?|activewear|athletic|running|gym|party|bridal)\b",
            text,
        ):
            continue
        if strict and re.search(
            r"\b(jeans?|denim|sneakers?|trainers?|tees?|t shirts?|tshirts?)\b", text
        ):
            continue
        accepted.append(item)
    return accepted
