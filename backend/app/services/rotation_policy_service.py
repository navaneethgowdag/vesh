"""
Real-World Garment Rotation & Outfit Repetition Policy Service.

Provides:
- Normalized, order-independent outfit fingerprinting by stable clothing item IDs.
- Garment rotation role classification (primary top/bottom/one-piece vs. reusable shoes/outerwear/accessories).
- Configurable rotation & cooldown evaluation that adapts gracefully to small wardrobes.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from uuid import UUID


DEFAULT_ROTATION_POLICY: Dict[str, Dict[str, Any]] = {
    "primary_top": {"avoid_consecutive": True, "preferred_cooldown_days": 2},
    "primary_bottom": {"avoid_consecutive": True, "preferred_cooldown_days": 2},
    "one_piece": {"avoid_consecutive": True, "preferred_cooldown_days": 2},
    "reusable_layer": {"avoid_consecutive": False, "preferred_cooldown_days": 0},
    "footwear": {"avoid_consecutive": True, "preferred_cooldown_days": 1},
    "accessory": {"avoid_consecutive": False, "preferred_cooldown_days": 0},
}


def compute_outfit_fingerprint(items_or_ids: Iterable[Any]) -> str:
    """Return a deterministic, order-independent fingerprint for a set of garments or UUIDs."""
    ids: List[str] = []
    for entry in items_or_ids or []:
        if entry is None:
            continue
        raw_id = getattr(entry, "id", entry)
        if raw_id is not None:
            ids.append(str(raw_id))
    return ":".join(sorted(set(ids)))


def compute_main_garments_fingerprint(items: Iterable[Any]) -> str:
    """Return an order-independent fingerprint of only main clothing pieces (tops, bottoms, one-pieces)."""
    main_roles = {"primary_top", "primary_bottom", "one_piece"}
    ids: List[str] = []
    for entry in items or []:
        if entry is None:
            continue
        raw_id = getattr(entry, "id", None)
        if raw_id is not None and classify_rotation_role(entry) in main_roles:
            ids.append(str(raw_id))
    return ":".join(sorted(set(ids)))


def _contains_token(text: str, tokens: Tuple[str, ...]) -> bool:
    """Word-boundary match so e.g. 'baggy' never falsely matches 'bag'."""
    if not text:
        return False
    return any(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", text) for t in tokens)


def classify_rotation_role(item: Any) -> str:
    """Map a clothing item into its real-world rotation role."""
    cat = str(getattr(item, "category", "") or "").lower().strip()
    sub = str(getattr(item, "subcategory", "") or "").lower().strip()
    name = str(getattr(item, "name", "") or "").lower().strip()
    cat_sub = f"{cat} {sub}"
    combined = f"{cat} {sub} {name}"

    if any(k in cat_sub for k in ("shoe", "shoes", "footwear", "sneaker", "loafer", "boot", "heel", "sandal", "flat", "jutti", "mojari")) or (
        not any(k in cat_sub for k in ("shirt", "top", "blouse", "pant", "trouser", "jean", "dress", "kurta", "skirt"))
        and _contains_token(name, ("shoe", "shoes", "sneaker", "sneakers", "loafer", "loafers", "oxford", "derby", "boot", "boots", "heel", "heels", "sandal", "sandals", "trainer", "slipper"))
    ):
        return "footwear"

    acc_tokens = (
        "watch", "watches", "belt", "belts", "bag", "bags", "handbag", "backpack",
        "tote", "sunglass", "sunglasses", "glasses", "eyewear", "scarf", "scarves",
        "tie", "ties", "necktie", "hat", "hats", "cap", "caps", "jewel", "jewellery",
        "jewelry", "earring", "earrings", "necklace", "bracelet", "ring", "rings",
        "accessory", "accessories", "cufflink", "cufflinks", "wallet", "gloves",
    )
    if _contains_token(cat_sub, acc_tokens) or (
        not any(k in cat_sub for k in ("shirt", "top", "blouse", "pant", "trouser", "jean", "short", "skirt", "dress", "kurta", "jacket", "blazer", "sweater", "hoodie"))
        and _contains_token(name, acc_tokens)
    ):
        return "accessory"

    if any(k in combined for k in (
        "jacket", "blazer", "coat", "outerwear", "cardigan", "trench",
        "parka", "windbreaker", "overcoat", "vest", "shrug", "dupatta",
    )):
        return "reusable_layer"

    if any(k in combined for k in (
        "dress", "one_piece", "one-piece", "jumpsuit", "romper", "gown",
        "saree", "lehenga", "sherwani", "anarkali",
    )):
        return "one_piece"

    if any(k in combined for k in (
        "bottom", "trouser", "jean", "denim", "chino", "pant", "pants",
        "slack", "skirt", "short", "jogger", "sweatpant", "legging", "salwar", "churidar",
    )):
        return "primary_bottom"

    return "primary_top"


def preload_last_worn_cache(items: Iterable[Any], recent_wears: Iterable[Any]) -> None:
    """Attach transient `_cached_last_worn_at` timestamps to eliminate N+1 lazy DB loads."""
    last_worn_lookup: Dict[UUID, datetime] = {}
    for w in (recent_wears or []):
        w_dt = getattr(w, "worn_at", None)
        if not w_dt:
            continue
        if not w_dt.tzinfo:
            w_dt = w_dt.replace(tzinfo=timezone.utc)
        outfit = getattr(w, "outfit", None)
        if outfit and getattr(outfit, "clothing_items", None):
            for ci in outfit.clothing_items:
                if getattr(ci, "id", None) is not None:
                    if ci.id not in last_worn_lookup or w_dt > last_worn_lookup[ci.id]:
                        last_worn_lookup[ci.id] = w_dt
    for ci in (items or []):
        if ci is None:
            continue
        try:
            lw_val = last_worn_lookup.get(ci.id)
            if lw_val is None and getattr(ci, "last_worn_on", None):
                lw_val = datetime.combine(ci.last_worn_on, datetime.min.time(), tzinfo=timezone.utc)
            setattr(ci, "_cached_last_worn_at", lw_val)
            setattr(ci, "_cached_last_worn_resolved", True)
        except Exception:
            pass


def clear_last_worn_cache(items: Iterable[Any]) -> None:
    """Remove transient `_cached_last_worn_*` attributes after recommendation scoring."""
    for ci in (items or []):
        if ci is None:
            continue
        for attr in ("_cached_last_worn_at", "_cached_last_worn_resolved"):
            if hasattr(ci, attr):
                try:
                    delattr(ci, attr)
                except Exception:
                    pass


def is_small_wardrobe(eligible_items: List[Any]) -> bool:
    """Detect small wardrobes where strict multi-day exclusions would starve options."""
    tops = sum(1 for i in eligible_items if classify_rotation_role(i) == "primary_top")
    bottoms = sum(1 for i in eligible_items if classify_rotation_role(i) == "primary_bottom")
    one_pieces = sum(1 for i in eligible_items if classify_rotation_role(i) == "one_piece")
    return (tops + one_pieces) <= 2 or (bottoms + one_pieces) <= 2


def evaluate_candidate_rotation(
    candidate_items: List[Any],
    target_date: date,
    worn_items_by_date: Optional[Dict[date, Set[UUID]]] = None,
    worn_fingerprints_by_date: Optional[Dict[date, Set[str]]] = None,
    planned_items_by_date: Optional[Dict[date, Set[UUID]]] = None,
    planned_fingerprints_by_date: Optional[Dict[date, Set[str]]] = None,
    small_wardrobe_mode: bool = False,
    allow_exact_repeat: bool = False,
    policy: Optional[Dict[str, Dict[str, Any]]] = None,
    min_main_gap_days: Optional[int] = None,
) -> Tuple[bool, float, List[str]]:
    """
    Evaluate real-world temporal wearability & repetition constraints for a candidate outfit.

    Returns:
        (is_eligible, penalty, factual_reasons)
    """
    active_policy = policy or DEFAULT_ROTATION_POLICY
    worn_items_by_date = worn_items_by_date or {}
    worn_fingerprints_by_date = worn_fingerprints_by_date or {}
    planned_items_by_date = planned_items_by_date or {}
    planned_fingerprints_by_date = planned_fingerprints_by_date or {}

    fp = compute_outfit_fingerprint(candidate_items)
    yesterday = target_date - timedelta(days=1)
    tomorrow = target_date + timedelta(days=1)

    adjacent_worn_fps = worn_fingerprints_by_date.get(yesterday, set()) | worn_fingerprints_by_date.get(tomorrow, set())
    adjacent_planned_fps = planned_fingerprints_by_date.get(yesterday, set()) | planned_fingerprints_by_date.get(tomorrow, set())

    # 1. Never recommend the exact same complete outfit on consecutive days when alternatives exist
    if fp and (fp in adjacent_worn_fps or fp in adjacent_planned_fps):
        if not allow_exact_repeat:
            return False, 1.0, []

    # 2. Check recent complete outfit repeat within 3 days (soft penalty)
    penalty = 0.0
    reasons: List[str] = []
    recent_exact_repeat = False
    for delta in (2, 3):
        d = target_date - timedelta(days=delta)
        if fp and (fp in worn_fingerprints_by_date.get(d, set()) or fp in planned_fingerprints_by_date.get(d, set())):
            penalty += 0.16 if delta == 2 else 0.10
            recent_exact_repeat = True

    # 3. Role-aware garment rotation (primary tops/bottoms/one-pieces vs reusable shoes/accessories/outerwear)
    primary_consecutive_reuse = False
    primary_cooldown_reuse = False

    adjacent_worn_items = worn_items_by_date.get(yesterday, set()) | worn_items_by_date.get(tomorrow, set())
    adjacent_planned_items = planned_items_by_date.get(yesterday, set()) | planned_items_by_date.get(tomorrow, set())
    two_days_ago = target_date - timedelta(days=2)
    two_days_ahead = target_date + timedelta(days=2)
    cooldown_items = (
        worn_items_by_date.get(two_days_ago, set())
        | planned_items_by_date.get(two_days_ago, set())
        | planned_items_by_date.get(two_days_ahead, set())
    )

    if min_main_gap_days is not None and min_main_gap_days > 0:
        blocked_main_items: Set[UUID] = set()
        for delta in range(1, min_main_gap_days + 1):
            d_back = target_date - timedelta(days=delta)
            d_fwd = target_date + timedelta(days=delta)
            blocked_main_items |= worn_items_by_date.get(d_back, set()) | worn_items_by_date.get(d_fwd, set())
            blocked_main_items |= planned_items_by_date.get(d_back, set()) | planned_items_by_date.get(d_fwd, set())
        for item in candidate_items:
            item_id = getattr(item, "id", None)
            if item_id and classify_rotation_role(item) in ("primary_top", "primary_bottom", "one_piece"):
                if item_id in blocked_main_items:
                    return False, 1.0, []

    for item in candidate_items:
        item_id = getattr(item, "id", None)
        if not item_id:
            continue
        role = classify_rotation_role(item)
        rules = active_policy.get(role, {"avoid_consecutive": False, "preferred_cooldown_days": 0})

        if role == "footwear":
            if item_id in adjacent_worn_items or item_id in adjacent_planned_items:
                penalty += 0.18
            elif item_id in cooldown_items:
                penalty += 0.05
        elif rules.get("avoid_consecutive"):
            if item_id in adjacent_worn_items or item_id in adjacent_planned_items:
                primary_consecutive_reuse = True
                # In normal wardrobes, strongly penalize consecutive reuse of primary garments;
                # in small wardrobes, keep a gentle penalty so feasible outfits still rank.
                penalty += 0.10 if small_wardrobe_mode else 0.26
            elif rules.get("preferred_cooldown_days", 0) >= 2 and item_id in cooldown_items:
                primary_cooldown_reuse = True
                penalty += 0.05 if small_wardrobe_mode else 0.11
        elif role == "reusable_layer":
            # Outerwear/blazers can be reused; apply only a tiny tie-breaker on consecutive days
            if item_id in adjacent_worn_items or item_id in adjacent_planned_items:
                penalty += 0.02
        # Accessories incur 0.0 repetition penalty

    # Build strictly factual explanations supported by observed history
    if adjacent_worn_items and not primary_consecutive_reuse:
        reasons.append("Different main garments from yesterday.")
    elif (adjacent_worn_fps or adjacent_planned_fps) and not recent_exact_repeat and fp not in (adjacent_worn_fps | adjacent_planned_fps):
        reasons.append("Avoids repeating a recently worn outfit.")

    if not primary_consecutive_reuse and not primary_cooldown_reuse and worn_items_by_date:
        reasons.append("Fresh rotation across your wardrobe.")

    return True, round(min(0.65, penalty), 3), reasons
