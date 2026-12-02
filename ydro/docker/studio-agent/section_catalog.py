"""Canonical semantic section catalog for generated commercial sites."""
import re

SECTION_ID = re.compile(r"[a-z][a-z0-9-]{0,47}")
SECTION_TYPES = (
    "home", "about", "history", "philosophy", "services", "catalog",
    "collection", "specifications", "benefits", "portfolio", "projects",
    "gallery", "technology", "materials", "production", "ingredients",
    "craftsmanship", "ritual", "process", "usage", "team", "reviews", "certificates", "achievements",
    "pricing", "plans", "comparison", "faq", "delivery", "booking",
    "consultation", "quote", "contacts", "cta",
)
DEFAULT_BY_TOPIC = {
    "perfume": ("home", "philosophy", "collection", "ingredients", "craftsmanship", "ritual", "gallery", "faq", "contacts"),
    "car": ("home", "about", "collection", "specifications", "benefits", "process", "booking", "contacts"),
    "hotel": ("home", "about", "catalog", "services", "gallery", "booking", "faq", "contacts"),
    "construction": ("home", "about", "services", "projects", "materials", "process", "quote", "contacts"),
    "coffee": ("home", "philosophy", "catalog", "production", "gallery", "faq", "contacts"),
    "watch": ("home", "philosophy", "collection", "specifications", "materials", "gallery", "consultation", "contacts"),
}
def valid_section_id(value):
    return isinstance(value, str) and bool(SECTION_ID.fullmatch(value))
def normalize_sections(raw, *, topic=""):
    if raw is None:
        lowered = str(topic).lower()
        key = next((k for k in DEFAULT_BY_TOPIC if k in lowered), None)
        raw = DEFAULT_BY_TOPIC.get(key, ("home", "about", "services", "benefits", "gallery", "faq", "contacts"))
    if not isinstance(raw, (list, tuple)) or not 5 <= len(raw) <= 16:
        raise ValueError("Semantic section plan must contain 5-16 sections.")
    result=[]
    for value in raw:
        if not valid_section_id(value) or value in {"header", "footer", "manual"}:
            raise ValueError("Semantic section IDs must be stable lowercase identifiers.")
        if value not in result: result.append(value)
    if len(result) < 5 or result[0] != "home" or result[-1] != "contacts":
        raise ValueError("Semantic section plan must start with home and end with contacts.")
    return result
