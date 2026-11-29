"""Validation of what comes in (the profile) and what comes back (the plan).

Everything from the browser and everything from the model is treated as
untrusted: it is type-checked, length-limited and clamped here before use.
"""

from __future__ import annotations

from typing import Any

CHOICES: dict[str, tuple[str, ...]] = {
    "home": ("Flat / apartment", "Terraced or semi house", "Detached house", "Room in shared house"),
    "tenure": ("Rent", "Own"),
    "heat": ("Gas boiler", "Electric heaters", "Heat pump", "Wood or solid fuel", "District heating", "Not sure"),
    "cook": ("Gas hob", "Electric hob", "Induction", "Not sure"),
    "commute": (
        "Petrol or diesel car", "Hybrid car", "Electric car",
        "Bus, tram or train", "Bike or walking", "Work from home",
    ),
    "diet": ("Meat most days", "Some meat", "Vegetarian", "Vegan"),
    "budget": ("Free changes only", "Low (under about 50)", "Flexible"),
}
# Where the first option is not the page's default. A test keeps this in step with index.html.
DEFAULT_CHOICE = {"budget": "Low (under about 50)"}

FLAGS: tuple[str, ...] = (
    "asthma or allergies", "young children", "pets",
    "damp or mould", "busy road outside", "someone smokes indoors",
)
CATEGORIES = ("routine", "air", "swap")
MAX_KG_PER_YEAR = 20000  # ceiling for one item's yearly saving; public/js/plan.js uses the same number
LOCATION_MAX = 80
LOCATION_ERROR = "Enter your city or area."  # the page shows the same text before it sends anything
EXTRA_MAX = 400  # also the maxlength in index.html


class ProfileError(ValueError):
    """The submitted profile is not acceptable. The message is safe to show."""


def _clean_text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    # Keep printable characters only (drops control and bidi override characters)
    # and angle brackets, so user text can never close the prompt's data fence.
    text = "".join(ch if ch.isprintable() and ch not in "<>" else " " for ch in value)
    return " ".join(text.split())[:limit]


def _clean_int(value: Any, low: int, high: int, default: int) -> int:
    if isinstance(value, bool):
        return default
    try:
        n = int(float(value))
    except (TypeError, ValueError, OverflowError):  # OverflowError: 1e999 / Infinity
        return default
    return max(low, min(high, n))


def parse_profile(data: Any) -> dict[str, Any]:
    """Validate and normalise a request body into a profile dict; raise ProfileError on bad input."""
    if not isinstance(data, dict):
        raise ProfileError("Send the profile as a JSON object.")
    loc = _clean_text(data.get("loc"), LOCATION_MAX)
    if not loc or not any(ch.isalpha() for ch in loc):
        raise ProfileError(LOCATION_ERROR)
    profile: dict[str, Any] = {"loc": loc}
    for key, options in CHOICES.items():
        value = data.get(key)
        profile[key] = value if value in options else DEFAULT_CHOICE.get(key, options[0])
    profile["dist"] = _clean_int(data.get("dist"), 0, 500, 0)
    profile["days"] = _clean_int(data.get("days"), 0, 7, 0)
    profile["people"] = _clean_int(data.get("people"), 1, 12, 1)
    raw_flags = data.get("flags")
    profile["flags"] = [f for f in FLAGS if isinstance(raw_flags, list) and f in raw_flags]
    profile["extra"] = _clean_text(data.get("extra"), EXTRA_MAX)
    return profile


def normalize_plan(raw: Any) -> dict[str, Any]:
    """Coerce a model reply into the exact shape the front end renders."""
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        raise ValueError("Model reply has no items list.")
    items: list[dict[str, Any]] = []
    for index, it in enumerate(raw["items"][:16]):
        if not isinstance(it, dict) or not str(it.get("title", "")).strip():
            continue
        category = it.get("category") if it.get("category") in CATEGORIES else "routine"
        raw_steps = it.get("steps")
        steps: list[Any] = raw_steps if isinstance(raw_steps, list) else []
        items.append({
            "id": f"{_clean_text(it.get('id'), 12) or 'x'}-{index}",
            "category": category,
            "title": _clean_text(it.get("title"), 120),
            "when": _clean_text(it.get("when"), 60),
            "steps": [t for t in (_clean_text(s, 200) for s in steps) if t][:4],
            "cause": _clean_text(it.get("cause"), 400),
            "effect": _clean_text(it.get("effect"), 600),
            "co2e_kg_year": _clean_int(it.get("co2e_kg_year"), 0, MAX_KG_PER_YEAR, 0),
            "air": _clean_text(it.get("air"), 40),
            "effort": _clean_int(it.get("effort"), 1, 3, 1),
            "cost": _clean_text(it.get("cost"), 40),
            "assumption": _clean_text(it.get("assumption"), 240),
        })
    if not items:
        raise ValueError("Model reply had no usable items.")
    raw_context = raw.get("context")
    context: list[Any] = raw_context if isinstance(raw_context, list) else []
    return {
        "headline": _clean_text(raw.get("headline"), 200),
        "context": [t for t in (_clean_text(c, 240) for c in context) if t][:3],
        "items": items,
    }
