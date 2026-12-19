"""One schedule resolver for both daily and weekly recommendations."""

from typing import Any, Dict, Optional


def resolve_routine(user_pref, target_date, google_calendar_connected=False):
    from app.core.taxonomy import normalize_occasion

    weekday_name = target_date.strftime("%A")
    routine_entry: Optional[Dict[str, Any]] = None
    if user_pref and getattr(user_pref, "weekly_routine", None):
        for r in user_pref.weekly_routine:
            if (
                isinstance(r, dict)
                and str(r.get("day", "")).strip().lower() == weekday_name.lower()
            ):
                routine_entry = r
                break

    act = str((routine_entry or {}).get("activity") or "").strip()
    dc_raw = str((routine_entry or {}).get("dress_code") or "").strip()
    time_range = str((routine_entry or {}).get("time_range") or "").strip()

    act_low = act.lower()
    resolved_occ = "Everyday"
    resolved_dc = dc_raw.lower().replace(" ", "_") if dc_raw else "casual"
    resolved_formality = 0.35

    lifestyle = getattr(user_pref, "lifestyle_occupation", None) or {}
    if not isinstance(lifestyle, dict):
        lifestyle = {}
    details = (
        lifestyle.get("details") or getattr(user_pref, "occupation_details", None) or {}
    )
    if not isinstance(details, dict):
        details = {}
    mode = str(details.get("workMode", "")).lower()
    code = str(details.get("dressCode") or "Smart Casual").lower().replace(" ", "_")
    remote = mode == "remote"
    if routine_entry:
        if act_low in {"work (home)", "work from home", "wfh", "remote work"} or (
            remote and act_low == "work"
        ):
            resolved_occ, resolved_dc, resolved_formality = (
                "Everyday",
                (resolved_dc if dc_raw and act_low != "work" else "casual"),
                0.32,
            )
        elif "workout" not in act_low and any(
            k in act_low for k in ("work", "office", "meeting", "corporate")
        ):
            resolved_occ = "Office"
            resolved_dc = resolved_dc if dc_raw else code
            resolved_formality = (
                0.64
                if (
                    dc_raw
                    and "casual" in dc_raw.lower()
                    and "smart" not in dc_raw.lower()
                    and "business" not in dc_raw.lower()
                )
                else 0.72
            )
        elif any(
            k in act_low for k in ("college", "study", "class", "university", "campus")
        ):
            resolved_occ = "College"
            resolved_dc = resolved_dc if dc_raw else "casual"
            resolved_formality = 0.40
        elif any(
            k in act_low
            for k in ("gym", "sport", "workout", "athletic", "run", "fitness")
        ):
            resolved_occ = "Gym"
            resolved_dc = resolved_dc if dc_raw else "athletic"
            resolved_formality = 0.15
        elif any(k in act_low for k in ("date", "anniversary")):
            resolved_occ = "Date Night"
            resolved_dc = resolved_dc if dc_raw else "smart_casual"
            resolved_formality = 0.62
        elif any(k in act_low for k in ("party", "dinner", "celebration")):
            canon_act = normalize_occasion(act)
            resolved_occ = canon_act.display_name if canon_act else "Party"
            resolved_dc = resolved_dc if dc_raw else "party"
            resolved_formality = 0.65
        elif any(k in act_low for k in ("travel", "flight", "airport", "trip")):
            resolved_occ = "Travel"
            resolved_dc = resolved_dc if dc_raw else "casual"
            resolved_formality = 0.35
        elif any(k in act_low for k in ("outing", "social")):
            resolved_occ = "Casual Outing"
            resolved_dc = resolved_dc if dc_raw else "casual"
            resolved_formality = 0.48
        elif any(k in act_low for k in ("rest", "home", "weekend", "relax", "errand")):
            resolved_occ = "Everyday"
            resolved_dc = resolved_dc if dc_raw else "casual"
            resolved_formality = 0.28
        elif dc_raw:
            canon_dc = normalize_occasion(dc_raw)
            if canon_dc:
                resolved_occ = canon_dc.display_name
                resolved_formality = round(
                    (canon_dc.min_formality + canon_dc.max_formality) / 2.0, 2
                )
        elif act:
            canon_act = normalize_occasion(act)
            if canon_act:
                resolved_occ = canon_act.display_name
                resolved_formality = round(
                    (canon_act.min_formality + canon_act.max_formality) / 2.0, 2
                )
        occasion_source = "daily_routine"
        rationale = f"Styled from your {weekday_name} daily routine" + (
            f" ({act}" + (f" · {dc_raw}" if dc_raw else "") + ")." if act else "."
        )
    else:
        occ_role = str((lifestyle or {}).get("occupation") or "").lower()
        is_weekday = target_date.weekday() < 5
        if is_weekday and occ_role == "student":
            resolved_occ = "College"
            resolved_dc = "casual"
            resolved_formality = 0.40
            occasion_source = "daily_routine"
            rationale = f"Matched to your weekday student routine for {weekday_name}."
        elif (
            is_weekday
            and not remote
            and occ_role in ("working_professional", "freelancer")
        ):
            resolved_occ = "Office"
            resolved_dc = code
            resolved_formality = 0.70
            occasion_source = "daily_routine"
            rationale = f"Matched to your weekday work routine for {weekday_name}."
        else:
            occasion_source = "default"
            rationale = f"Default everyday styling for {weekday_name}."

    if resolved_occ == "Office" and resolved_dc in {
        "business_formal",
        "formal",
        "uniform_/_scrubs",
    }:
        resolved_formality = 0.9
    return {
        "has_calendar_plan": False,
        "occasion": resolved_occ,
        "sentiment": "routine",
        "mood": "routine",
        "dress_code": resolved_dc,
        "formality": round(resolved_formality, 2),
        "rationale": rationale,
        "provider": occasion_source,
        "occasion_source": occasion_source,
        "google_calendar_connected": google_calendar_connected,
        "routine_entry": routine_entry
        or {
            "day": weekday_name,
            "activity": act or resolved_occ,
            "time_range": time_range,
            "dress_code": dc_raw or resolved_dc,
        },
        "events": [],
        "primary_event": None,
    }


def active_events(events, connected):
    """Manual events work independently of a Google connection."""
    return [
        event
        for event in events or []
        if (connected or getattr(event, "event_source", None) != "google")
        and getattr(event, "status", None)
        not in {"cancelled", "canceled", "deleted", "skipped"}
    ]


def resolve_weather(user_pref, default_city=None):
    """Return whether forecasts are allowed and the account's preferred city."""
    settings = getattr(user_pref, "recommendation_settings", None) or {}
    if settings.get("weather_mode") == "off":
        return False, None
    if settings.get("weather_mode") == "city":
        return True, (settings.get("weather_city") or "").strip() or default_city
    return True, default_city
